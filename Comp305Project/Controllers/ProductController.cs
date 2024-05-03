using Comp305Project.Models;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using System.Linq.Expressions;

namespace Comp305Project.Controllers
{
    [ApiController]
    [Route("api/[controller]")]
    public class ProductController : ControllerBase
    {
        //get all items within product table
        [HttpGet("[action]")]
        public IActionResult getItems()
        {
            try
            {
                using (MyContext db = new MyContext())
                {
                    List<ProductModel> products = db.Product.ToList(); // routes to the list of the items within products
                    return new ObjectResult(products); // returns
                }
            }
            catch (Exception e)
            {
                Console.WriteLine("Error message " + e.Message + ", stack trace" + e.StackTrace);
                return BadRequest(e.Message);   // logs the errors and prints them to the console
            }   
        }
       

        [HttpPost("[action]")]
        public async Task<IActionResult> PostItems([FromBody] ProductModel value)
        {
            try
            {
                /*
                    public string? Name { get; set; }
                    public string? Description { get; set; }
                    public double? Price { get; set; }
                    public int? Stock { get; set; }
                    public DateTime dateAdded { get; set; }
                    public DateTime dateUpdated { get; set; }
                */
                using (MyContext db = new MyContext())
                {
                    ProductModel model = new ProductModel();

                    model.Name = value.Name;
                    model.Description = value.Description;
                    model.Price = value.Price;
                    model.Stock = value.Stock;
                    model.dateAdded = DateTime.Now;
                    model.dateUpdated = DateTime.Now;   
                    
                    db.Product.Add(model);
                    await db.SaveChangesAsync();

                    return new ObjectResult(model);
                }
            }
            catch (Exception e)
            {
                Console.WriteLine("Error message " + e.Message + ", stack trace" + e.StackTrace);
                return BadRequest(e.Message);   // logs the errors and prints them to the console
            }
        }
        [HttpPut("[action]/{id}")] // => [action] maps to "getById" because the method is called GetById()
        public async Task<IActionResult> updateItems([FromBody] ProductModel value, Int64 id)
        {
            try
            {
                Console.WriteLine("Updating user id " + id);

                // connect to the database
                using (MyContext db = new MyContext())
                {
                    ProductModel Product = await db.Product.FirstOrDefaultAsync(x => x.ProductId == id);
                    if (Product == null)
                    {
                        Console.WriteLine("Product id " + id + "not found");
                        return NotFound("Product not found"); // return a 404
                    }


                    Product.Name = value.Name;
                    Product.Description = value.Description;
                    Product.Price = value.Price;
                    Product.Stock = value.Stock;
                    Product.dateUpdated = DateTime.UtcNow;

                    db.Product.Update(Product);
                    await db.SaveChangesAsync();

                    return new ObjectResult(Product);
                }

            }
            catch (Exception ex)
            {
                Console.WriteLine("Put got exception: " + ex.Message + ", Stack = " + ex.StackTrace);
                return BadRequest(ex.Message);
            }
        }
        // deletes items by their id. 1 at a time, each call only does the specified id 
        [HttpDelete("[action]/{id}")]
        public async Task<IActionResult> DeleteItem(Int64 id)
        {
            try
            {
                using(MyContext db = new MyContext())
                {
                    ProductModel Product = await db.Product.FirstOrDefaultAsync(x => x.ProductId == id);
                    if (Product != null)
                    {
                        Console.WriteLine("deleting item with Id: " + Product.ProductId);
                        db.Product.Remove(Product);
                        await db.SaveChangesAsync();
                    }
                    Console.WriteLine("Product didn't exist or was already Deleted");
                    return new OkResult();
                }
            }
            catch(Exception e)
            {
                Console.WriteLine("Got exception: "+ e.Message + "Stack trace: " + e.StackTrace);
                return BadRequest(e);
            }
        }

    }
}
