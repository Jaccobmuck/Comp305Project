using Microsoft.AspNetCore.Mvc.Authorization;

namespace Comp305Project.Server
{
    public class Program
    {
        public static void Main(string[] args)
        {
            var builder = WebApplication.CreateBuilder(args);

            builder.Services.AddMvc(config =>
            {
              //  config.Filters.Add(new AuthorizeFilter()); // Remove this line if you don't want any authorization either
            });

            builder.Services.AddControllersWithViews();

            var app = builder.Build();

            app.UseStaticFiles();
            app.UseRouting();

            app.MapControllerRoute(
                name: "default",
                pattern: "{controller}/{action=Index}/{id?}");

            app.MapFallbackToFile("index.html");

            app.Run();
        }
    }
}