using Comp305Project.Models;
using Microsoft.AspNetCore.Mvc;

namespace Comp305Project.Controllers
{
    [ApiController]
    [Route("api/[controller]")]
    public class ProductLocationController :ControllerBase
    {
        [HttpGet("[action]")]
       public IActionResult getitems()
        {
            try
            {
                using(MyContext db = new MyContext())
                {
                    List<ProductLocationModel> productLocations = db.productLocations.ToList();
                    return new ObjectResult(productLocations);
                }
            }
            catch(Exception e) { 
                Console.WriteLine("Got exception at: "+ e.Message + " Stack Trace: " + e.StackTrace);
                return BadRequest();
            }
        }
        [HttpPost]
        public IActionResult addItem([FromBody] ProductLocationModel value)
        {
            try
            {
                using (MyContext db = new MyContext())
                {
                    ProductLocationModel productLocation = new ProductLocationModel();
                    productLocation.ProductId= value.ProductId;
                    productLocation.Capacity= value.Capacity;
                    productLocation.Hours= value.Hours;
                    productLocation.Address= value.Address;
                    productLocation.PhoneNumber= value.PhoneNumber;

                    return new ObjectResult(productLocation);
                }
            }
            catch(Exception e) 
            {
                Console.WriteLine("got an exception at: " + e.Message + " Stack: " + e.StackTrace);
                return BadRequest();
            }
        }

    }
}
